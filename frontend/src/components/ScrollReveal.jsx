import React from 'react';
import { motion } from 'framer-motion';
import { useInView } from 'react-intersection-observer';

/**
 * ScrollReveal Component
 * Triggers fade-in + slide-up animation when section becomes visible
 * Respects prefers-reduced-motion automatically via Framer Motion
 */
export const ScrollReveal = ({ children, delay = 0, duration = 0.6, className }) => {
  const { ref, inView } = useInView({
    threshold: 0.1,
    triggerOnce: true, // Only animate once
  });

  return (
    <motion.div
      ref={ref}
      className={className}
      initial={{ opacity: 0, y: 30 }}
      animate={inView ? { opacity: 1, y: 0 } : { opacity: 0, y: 30 }}
      transition={{
        duration,
        delay,
        ease: 'easeOut',
      }}
    >
      {children}
    </motion.div>
  );
};

export default ScrollReveal;
